import type { TextFile } from "../chat/files";
import { request } from "./session";
import { readEvents } from "./sse";
import type {
  Conversation,
  ConversationListItem,
  Message,
  ReplyEvent,
  StoredFile,
  Usage,
  User,
} from "./types";

export const CONVERSATIONS_PAGE = 50;
export const MESSAGES_PAGE = 50;
export const FILES_PAGE = 50;

const JSON_HEADERS = { "Content-Type": "application/json" };

export async function getProfile(): Promise<User> {
  return (await request("/api/users/me")).json();
}

export async function listConversations(
  offset: number,
): Promise<ConversationListItem[]> {
  const query = `limit=${CONVERSATIONS_PAGE}&offset=${offset}`;
  return (await request(`/api/conversations?${query}`)).json();
}

export async function getConversation(id: string): Promise<Conversation> {
  return (await request(`/api/conversations/${id}`)).json();
}

export async function createConversation(
  title: string,
  agentId: string | null,
): Promise<Conversation> {
  const response = await request("/api/conversations", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ title, agent_id: agentId }),
  });
  return response.json();
}

export async function deleteConversation(id: string): Promise<void> {
  await request(`/api/conversations/${id}`, { method: "DELETE" });
}

/** Удалить диалоги вместе с файлами, при null – все. */
export function deleteConversations(ids: string[] | null): Promise<void> {
  return deleteMany("/api/conversations", ids);
}

export async function getUsage(): Promise<Usage> {
  return (await request("/api/usage")).json();
}

export async function listFiles(offset: number): Promise<StoredFile[]> {
  const query = `limit=${FILES_PAGE}&offset=${offset}`;
  return (await request(`/api/attachments?${query}`)).json();
}

/** Удалить содержимое файлов, при null – всех. Сообщения остаются. */
export function deleteFiles(ids: string[] | null): Promise<void> {
  return deleteMany("/api/attachments", ids);
}

async function deleteMany(path: string, ids: string[] | null): Promise<void> {
  if (ids === null) {
    await request(path, { method: "DELETE" });
    return;
  }
  await request(`${path}/delete`, {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ ids }),
  });
}

export async function listMessages(
  conversationId: string,
  before?: number,
): Promise<Message[]> {
  const query = new URLSearchParams({ limit: String(MESSAGES_PAGE) });
  if (before !== undefined) query.set("before", String(before));
  return (
    await request(`/api/conversations/${conversationId}/messages?${query}`)
  ).json();
}

export async function* sendMessage(
  conversationId: string,
  content: string,
  model: string,
  files: TextFile[],
  signal: AbortSignal,
): AsyncGenerator<ReplyEvent> {
  const response = await request(
    `/api/conversations/${conversationId}/messages`,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({
        content,
        model,
        attachments: files.map(({ name, content }) => ({ name, content })),
      }),
      signal,
    },
  );
  if (response.body) yield* readEvents<ReplyEvent>(response.body);
}

export async function readFile(id: string): Promise<string> {
  return (await request(`/api/attachments/${id}`)).text();
}

/** Скачать файл. Ссылкой нельзя: в неё не вложить токен. */
export async function downloadFile(id: string, name: string): Promise<void> {
  const response = await request(`/api/attachments/${id}`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // Не сразу: браузеру нужно успеть начать загрузку.
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
