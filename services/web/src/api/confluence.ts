import { randomToken } from "./oauth";
import { request } from "./session";

/** Сюда возвращает Atlassian. Адрес указан в настройках приложения Atlassian. */
export const CONFLUENCE_RETURN_PATH = "/connect/confluence";

const PATH = "/api/sources/confluence";
const AUTHORIZE_URL = "https://auth.atlassian.com/authorize";
const STATE_KEY = "ultima.confluence_state";
// offline_access: без него доступ закончится через час.
const SCOPES = "offline_access read:space:confluence read:page:confluence";
const JSON_HEADERS = { "Content-Type": "application/json" };

export interface Confluence {
  /** null: сервер не настроен. */
  client_id: string | null;
  /** null: не подключён. */
  sites: { id: string; name: string; url: string }[] | null;
}

export interface Space {
  site_id: string;
  id: string;
  key: string;
  name: string;
  personal: boolean;
  url: string;
  selected: boolean;
}

/** Как идёт загрузка выбранного раздела. */
export interface SpaceSync {
  site_id: string;
  id: string;
  /** Сколько страниц доступно поиску. */
  pages: number;
  /** Ждёт загрузки или загружается прямо сейчас. */
  pending: boolean;
  synced_at: string | null;
  /** Код последней неудачи. */
  error: string | null;
}

/** Ответ Atlassian не относится к подключению, начатому в этой вкладке. */
export class ConfluenceAttemptError extends Error {}

export async function getConfluence(): Promise<Confluence> {
  return (await request(PATH)).json();
}

export async function disconnectConfluence(): Promise<void> {
  await request(PATH, { method: "DELETE" });
}

export async function listSpaces(): Promise<Space[]> {
  return (await request(`${PATH}/spaces`)).json();
}

export async function selectSpaces(spaces: Space[]): Promise<void> {
  await request(`${PATH}/spaces`, {
    method: "PUT",
    headers: JSON_HEADERS,
    body: JSON.stringify({
      spaces: spaces.map(({ site_id, id }) => ({ site_id, id })),
    }),
  });
}

export async function listSyncStates(): Promise<SpaceSync[]> {
  return (await request(`${PATH}/sync`)).json();
}

/** Перечитать страницы сейчас, а не по расписанию. */
export async function requestSync(): Promise<void> {
  await request(`${PATH}/sync`, { method: "POST" });
}

/** Запомнить попытку и вернуть адрес страницы Atlassian. */
export function prepareConnection(clientId: string): string {
  const state = randomToken();
  sessionStorage.setItem(STATE_KEY, state);
  const query = new URLSearchParams({
    audience: "api.atlassian.com",
    client_id: clientId,
    scope: SCOPES,
    redirect_uri: returnUrl(),
    state,
    response_type: "code",
    prompt: "consent",
  });
  // Пробелы как %20: так их записывает документация Atlassian.
  return `${AUTHORIZE_URL}?${query.toString().replaceAll("+", "%20")}`;
}

/** Завершить подключение. null, если пользователь отказался на странице Atlassian. */
export async function finishConnection(
  search: string,
): Promise<Confluence | null> {
  const params = new URLSearchParams(search);
  const state = sessionStorage.getItem(STATE_KEY);
  sessionStorage.removeItem(STATE_KEY);
  // Чужая ссылка с кодом подключила бы к аккаунту чужой Confluence.
  if (!state || params.get("state") !== state) {
    throw new ConfluenceAttemptError("Unexpected state");
  }
  if (params.get("error") === "access_denied") return null;
  const code = params.get("code");
  if (!code) throw new ConfluenceAttemptError("Expected code");
  const response = await request(PATH, {
    method: "PUT",
    headers: JSON_HEADERS,
    body: JSON.stringify({ code, redirect_uri: returnUrl() }),
  });
  return response.json();
}

function returnUrl(): string {
  return window.location.origin + CONFLUENCE_RETURN_PATH;
}
