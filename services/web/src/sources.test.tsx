import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { prepareConnection } from "./api/confluence";
import { setLanguage } from "./i18n/language";
import { fakeDialogs, fakeServer, modelCatalog, tokens } from "./testing";

const PATH = "/api/sources/confluence";
const SITE = { id: "s1", name: "Команда", url: "https://team.atlassian.net" };

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem("ultima.refresh_token", "refresh-0");
  setLanguage("ru");
  fakeDialogs();
  Object.defineProperty(navigator, "locks", {
    configurable: true,
    value: { request: (_: string, task: () => unknown) => task() },
  });
});

afterEach(cleanup);

function failure(status: number, code: string) {
  return Response.json({ detail: "", code }, { status });
}

/** Сервер, который помнит подключение и выбранные разделы. */
function serve({
  connected = false,
  clientId = "my-app" as string | null,
  spacesFailure = null as Response | null,
  syncError = null as string | null,
} = {}) {
  // StrictMode спрашивает состояние дважды.
  let syncing = 2;
  let sites = connected ? [SITE] : null;
  let selected = ["1"];
  const state = () => Response.json({ client_id: clientId, sites });
  return fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "POST /api/auth/logout": () => new Response(null, { status: 204 }),
    "GET /api/auth/google": () => Response.json({ client_id: null }),
    "GET /api/users/me": () => Response.json({ id: "u1", email: "a@b.c" }),
    "GET /api/models": () => Response.json(modelCatalog()),
    "GET /api/conversations": () => Response.json([]),
    [`GET ${PATH}`]: state,
    [`PUT ${PATH}`]: () => {
      sites = [SITE];
      return state();
    },
    [`DELETE ${PATH}`]: () => {
      sites = null;
      return new Response(null, { status: 204 });
    },
    [`GET ${PATH}/spaces`]: () =>
      spacesFailure ??
      Response.json(
        ["RAG Test", "HR"].map((name, index) => ({
          site_id: "s1",
          id: `${index + 1}`,
          key: `K${index + 1}`,
          name,
          personal: false,
          url: `${SITE.url}/wiki/spaces/K${index + 1}`,
          selected: selected.includes(`${index + 1}`),
        })),
      ),
    [`GET ${PATH}/sync`]: () => {
      // Первый ответ – загрузка ещё идёт.
      const pending = syncing-- > 0;
      return Response.json(
        selected.map((id) => ({
          site_id: "s1",
          id,
          pages: pending ? 0 : 3,
          pending,
          synced_at: pending ? null : "2026-12-26T10:00:00Z",
          error: pending ? null : syncError,
        })),
      );
    },
    [`POST ${PATH}/sync`]: () => {
      syncing = 1;
      return new Response(null, { status: 202 });
    },
    [`PUT ${PATH}/spaces`]: async (request) => {
      const { spaces } = await request.json();
      selected = spaces.map(({ id }: { id: string }) => id);
      return new Response(null, { status: 204 });
    },
  });
}

function open(path = "/settings/sources") {
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
  return userEvent.setup();
}

const button = (name: string) => screen.findByRole("button", { name });
const checkbox = (name: RegExp) =>
  screen.findByRole<HTMLInputElement>("checkbox", { name });
const saveButton = () =>
  screen.getByRole<HTMLButtonElement>("button", { name: "Сохранить" });
const puts = (requests: Request[]) =>
  requests.filter(({ method }) => method === "PUT");

test("server without atlassian app explains it instead of the button", async () => {
  serve({ clientId: null });
  open();

  expect(await screen.findByText(/не настроено на сервере/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Подключить" })).toBeNull();
});

test("atlassian page is asked only for reading", () => {
  const url = new URL(prepareConnection("my-app"));

  expect(url.origin + url.pathname).toBe(
    "https://auth.atlassian.com/authorize",
  );
  expect(url.search).not.toContain("+");
  expect(Object.fromEntries(url.searchParams)).toMatchObject({
    client_id: "my-app",
    redirect_uri: `${window.location.origin}/connect/confluence`,
    scope: "offline_access read:space:confluence read:page:confluence",
  });
});

test("return from atlassian connects once and shows spaces", async () => {
  const requests = serve();
  const state = new URL(prepareConnection("my-app")).searchParams.get("state");
  open(`/connect/confluence?code=abc&state=${state}`);

  expect((await checkbox(/RAG Test/)).checked).toBe(true);
  expect((await checkbox(/HR/)).checked).toBe(false);
  expect(puts(requests)).toHaveLength(1);
  expect(await puts(requests)[0]?.json()).toEqual({
    code: "abc",
    redirect_uri: `${window.location.origin}/connect/confluence`,
  });
});

test("code from someone else's link is not used", async () => {
  const requests = serve();
  prepareConnection("my-app");
  open("/connect/confluence?code=abc&state=foreign");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "прервалось",
  );
  expect(await button("Подключить")).toBeTruthy();
  expect(puts(requests)).toHaveLength(0);
});

test("refusal at atlassian is not an error", async () => {
  serve();
  const state = new URL(prepareConnection("my-app")).searchParams.get("state");
  open(`/connect/confluence?error=access_denied&state=${state}`);

  expect(await button("Подключить")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("chosen spaces are saved", async () => {
  const requests = serve({ connected: true });
  const user = open();
  await user.click(await checkbox(/HR/));
  await user.click(await checkbox(/RAG Test/));

  await user.click(saveButton());

  expect(await screen.findByText("Сохранено")).toBeTruthy();
  expect(await puts(requests)[0]?.json()).toEqual({
    spaces: [{ site_id: "s1", id: "2" }],
  });
  expect(saveButton().disabled).toBe(true);
});

test("ended access offers to reconnect", async () => {
  serve({ connected: true, spacesFailure: failure(409, "reconnect_required") });
  open();

  expect(await button("Подключить заново")).toBeTruthy();
});

test("confluence is disconnected only after confirmation", async () => {
  const requests = serve({ connected: true });
  const user = open();
  await user.click(await button("Отключить"));
  const dialog = await screen.findByRole("dialog");
  expect(requests.some(({ method }) => method === "DELETE")).toBe(false);

  await user.click(within(dialog).getByRole("button", { name: "Отключить" }));

  expect(await button("Подключить")).toBeTruthy();
});

test("account menu closes on escape and outside click", async () => {
  serve();
  const user = open("/");
  const trigger = await button("Аккаунт a@b.c");

  await user.click(trigger);
  expect(screen.getByText("a@b.c")).toBeTruthy();
  await user.keyboard("{Escape}");
  expect(screen.queryByText("a@b.c")).toBeNull();
  expect(document.activeElement).toBe(trigger);

  await user.click(trigger);
  await user.click(document.body);
  expect(screen.queryByText("a@b.c")).toBeNull();
});

test("language is switched in the account menu", async () => {
  serve();
  const user = open("/");
  await user.click(await button("Аккаунт a@b.c"));
  await user.click(screen.getByRole("button", { name: /Русский/ }));

  await user.click(screen.getByRole("button", { name: "English" }));

  expect(await button("Account a@b.c")).toBeTruthy();
});

test("account menu logs out", async () => {
  const requests = serve();
  const user = open("/");
  await user.click(await button("Аккаунт a@b.c"));

  await user.click(screen.getByRole("button", { name: "Выйти" }));

  expect(await screen.findByLabelText("Пароль")).toBeTruthy();
  await vi.waitFor(() =>
    expect(requests.some(({ url }) => url.endsWith("/logout"))).toBe(true),
  );
});

test("loading progress updates by itself and can be repeated", async () => {
  const requests = serve({ connected: true });
  const user = open();

  expect(await screen.findByText("Загружаю страницы…")).toBeTruthy();
  expect(
    await screen.findByText(/^3 страницы · /, {}, { timeout: 4000 }),
  ).toBeTruthy();

  await user.click(await button("Обновить"));

  expect(await screen.findByText("Загружаю страницы…")).toBeTruthy();
  expect(
    requests.some(({ method, url }) => method === "POST" && /sync$/.test(url)),
  ).toBe(true);
});

test("failed loading is explained", async () => {
  serve({ connected: true, syncError: "embeddings_unavailable" });
  open();

  expect(
    await screen.findByText(/Модель эмбеддингов/, {}, { timeout: 4000 }),
  ).toBeTruthy();
});
