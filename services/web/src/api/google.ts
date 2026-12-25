import { ApiError } from "./errors";
import { signIn } from "./session";

/** Страница, на которую возвращает Google. Её адрес указан в настройках Google. */
export const GOOGLE_RETURN_PATH = "/auth/google";

const AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth";
const ATTEMPT_KEY = "ultima.google_attempt";

interface Attempt {
  state: string;
  verifier: string;
}

/** Пользователь сам отказался от входа на странице Google. */
export class GoogleCancelledError extends Error {}

/** Ответ Google не относится к входу, начатому в этой вкладке. */
export class GoogleAttemptError extends Error {}

/** Email занят аккаунтом с паролем: пароль нужно подтвердить. */
export class GoogleLinkRequiredError extends Error {
  readonly linkToken: string;

  constructor(linkToken: string) {
    super("Password confirmation required");
    this.linkToken = linkToken;
  }
}

/** null, если вход через Google на сервере не настроен. */
export async function getGoogleClientId(): Promise<string | null> {
  const response = await fetch("/api/auth/google");
  if (!response.ok) throw new ApiError(response.status);
  return (await response.json()).client_id;
}

/** Запомнить попытку входа и вернуть адрес страницы Google. */
export async function prepareGoogleSignIn(clientId: string): Promise<string> {
  const attempt: Attempt = { state: randomToken(), verifier: randomToken() };
  sessionStorage.setItem(ATTEMPT_KEY, JSON.stringify(attempt));
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(attempt.verifier),
  );
  const query = new URLSearchParams({
    client_id: clientId,
    redirect_uri: returnUrl(),
    response_type: "code",
    scope: "openid email",
    state: attempt.state,
    code_challenge: toBase64Url(new Uint8Array(digest)),
    code_challenge_method: "S256",
    prompt: "select_account",
  });
  return `${AUTHORIZE_URL}?${query}`;
}

/** Завершить вход по параметрам, с которыми вернул Google. */
export async function finishGoogleSignIn(search: string): Promise<void> {
  const params = new URLSearchParams(search);
  const attempt = takeAttempt();
  // Чужая ссылка с кодом не должна впустить в чужой аккаунт.
  if (!attempt || params.get("state") !== attempt.state) {
    throw new GoogleAttemptError("Unexpected state");
  }
  if (params.get("error") === "access_denied") {
    throw new GoogleCancelledError("Cancelled by user");
  }
  const code = params.get("code");
  if (!code) throw new GoogleAttemptError("Expected code");
  try {
    await signIn("/api/auth/google", {
      code,
      code_verifier: attempt.verifier,
      redirect_uri: returnUrl(),
    });
  } catch (error) {
    const linkToken = error instanceof ApiError && readLinkToken(error.body);
    if (linkToken) throw new GoogleLinkRequiredError(linkToken);
    throw error;
  }
}

export async function linkGoogle(
  linkToken: string,
  password: string,
): Promise<void> {
  await signIn("/api/auth/google/link", { link_token: linkToken, password });
}

function returnUrl(): string {
  return window.location.origin + GOOGLE_RETURN_PATH;
}

function takeAttempt(): Attempt | null {
  const stored = sessionStorage.getItem(ATTEMPT_KEY);
  sessionStorage.removeItem(ATTEMPT_KEY);
  return stored ? JSON.parse(stored) : null;
}

function readLinkToken(body: unknown): string | null {
  if (typeof body !== "object" || body === null) return null;
  const token = "link_token" in body ? body.link_token : null;
  return typeof token === "string" ? token : null;
}

function randomToken(): string {
  return toBase64Url(crypto.getRandomValues(new Uint8Array(32)));
}

function toBase64Url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
}
