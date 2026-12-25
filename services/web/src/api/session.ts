import { ApiError, SignedOutError } from "./errors";

const REFRESH_TOKEN_KEY = "ultima.refresh_token";
const EXPIRY_MARGIN_MS = 30_000;

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

// Access-токен только в памяти: он короткий и легко получить новый.
let access: { token: string; expiresAt: number } | null = null;
let refreshing: Promise<string> | null = null;
let onSignedOut: () => void = () => {};

export function hasSession(): boolean {
  return localStorage.getItem(REFRESH_TOKEN_KEY) !== null;
}

/** Сообщать, когда сессия закончилась здесь или в другой вкладке. */
export function watchSession(callback: () => void): () => void {
  onSignedOut = callback;
  const onStorage = (event: StorageEvent) => {
    if (event.key !== REFRESH_TOKEN_KEY) return;
    if (event.newValue === null) endSession();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    onSignedOut = () => {};
    window.removeEventListener("storage", onStorage);
  };
}

export async function login(email: string, password: string): Promise<void> {
  await signIn("/api/auth/login", { email, password });
}

/** Войти запросом, который отвечает парой токенов. */
export async function signIn(path: string, body: unknown): Promise<void> {
  store(await postJson(path, body));
}

export async function register(email: string, password: string): Promise<void> {
  await post("/api/auth/register", { email, password });
  await login(email, password);
}

export async function logout(): Promise<void> {
  const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
  endSession();
  if (refreshToken) {
    await post("/api/auth/logout", { refresh_token: refreshToken });
  }
}

/** Запрос от имени пользователя. Ответ с ошибкой становится ApiError. */
export async function request(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const token = await getAccessToken();
  let response = await send(path, init, token);
  if (response.status === 401) {
    if (access?.token === token) access = null;
    response = await send(path, init, await getAccessToken());
  }
  if (response.status === 401) {
    endSession();
    throw new SignedOutError();
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      await response.json().catch(() => null),
    );
  }
  return response;
}

function send(path: string, init: RequestInit, token: string) {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(path, { ...init, headers });
}

async function getAccessToken(): Promise<string> {
  if (access && Date.now() < access.expiresAt - EXPIRY_MARGIN_MS) {
    return access.token;
  }
  // Refresh-токен одноразовый: повторное использование закрывает всю сессию.
  // Поэтому обмен один на вкладку, а между вкладками – по очереди.
  refreshing ??= navigator.locks
    .request("ultima.refresh", refresh)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function refresh(): Promise<string> {
  // Читаем внутри блокировки: другая вкладка могла уже обменять токен.
  const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!refreshToken) {
    endSession();
    throw new SignedOutError();
  }
  try {
    const tokens = await postJson("/api/auth/refresh", {
      refresh_token: refreshToken,
    });
    // Пока ждали ответа, пользователь мог выйти: не возвращаем его обратно.
    if (localStorage.getItem(REFRESH_TOKEN_KEY) !== refreshToken) {
      throw new SignedOutError();
    }
    return store(tokens);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      endSession();
      throw new SignedOutError();
    }
    throw error;
  }
}

function store(tokens: TokenResponse): string {
  localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
  access = {
    token: tokens.access_token,
    expiresAt: Date.now() + tokens.expires_in * 1000,
  };
  return tokens.access_token;
}

function endSession(): void {
  access = null;
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  onSignedOut();
}

async function post(path: string, body: unknown): Promise<Response> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new ApiError(
      response.status,
      await response.json().catch(() => null),
    );
  }
  return response;
}

async function postJson(path: string, body: unknown): Promise<TokenResponse> {
  return (await post(path, body)).json();
}
