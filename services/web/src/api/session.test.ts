import { beforeEach, expect, test, vi } from "vitest";
import { fakeLocks, fakeServer, tokens } from "../testing";

const KEY = "ultima.refresh_token";

// Access-токен хранится в модуле, поэтому каждому тесту нужен свежий модуль.
async function loadSession() {
  vi.resetModules();
  return import("./session");
}

beforeEach(() => {
  localStorage.clear();
  fakeLocks();
});

function bearer(request: Request | undefined) {
  return request?.headers.get("Authorization");
}

test("login lets requests through with the access token", async () => {
  const requests = fakeServer({
    "POST /api/auth/login": () => tokens("1"),
    "GET /api/conversations": () => Response.json([]),
  });
  const session = await loadSession();

  await session.login("a@example.com", "password");
  await session.request("/api/conversations");

  expect(bearer(requests[1])).toBe("Bearer access-1");
  expect(localStorage.getItem(KEY)).toBe("refresh-1");
});

test("parallel requests exchange the one-time refresh token only once", async () => {
  localStorage.setItem(KEY, "refresh-0");
  const requests = fakeServer({
    "POST /api/auth/refresh": () => tokens("1"),
    "GET /api/conversations": () => Response.json([]),
  });
  const session = await loadSession();

  await Promise.all([
    session.request("/api/conversations"),
    session.request("/api/conversations"),
  ]);

  const refreshes = requests.filter(({ url }) => url.endsWith("/refresh"));
  expect(refreshes).toHaveLength(1);
});

test("rejected access token is refreshed and the request repeated", async () => {
  const requests = fakeServer({
    "POST /api/auth/login": () => tokens("old"),
    "POST /api/auth/refresh": () => tokens("new"),
    "GET /api/conversations": (request) =>
      bearer(request) === "Bearer access-new"
        ? Response.json([])
        : new Response(null, { status: 401 }),
  });
  const session = await loadSession();
  await session.login("a@example.com", "password");

  const response = await session.request("/api/conversations");

  expect(response.status).toBe(200);
  expect(requests).toHaveLength(4);
});

test("expired session signs the user out", async () => {
  localStorage.setItem(KEY, "refresh-0");
  fakeServer({
    "POST /api/auth/refresh": () => new Response(null, { status: 401 }),
  });
  const session = await loadSession();
  const onSignedOut = vi.fn();
  session.watchSession(onSignedOut);

  await expect(session.request("/api/conversations")).rejects.toThrow(
    "Signed out",
  );

  expect(onSignedOut).toHaveBeenCalled();
  expect(session.hasSession()).toBe(false);
});

test("unavailable auth service does not sign the user out", async () => {
  localStorage.setItem(KEY, "refresh-0");
  fakeServer({
    "POST /api/auth/refresh": () => new Response(null, { status: 502 }),
  });
  const session = await loadSession();

  await expect(session.request("/api/conversations")).rejects.toThrow("502");

  expect(session.hasSession()).toBe(true);
});
