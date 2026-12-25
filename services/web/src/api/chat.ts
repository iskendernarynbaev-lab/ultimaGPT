import { request } from "./session";
import { readEvents } from "./sse";
import type { Conversation, Message, ReplyEvent, User } from "./types";

export const CONVERSATIONS_PAGE = 50;
export const MESSAGES_PAGE = 50;

const JSON_HEADERS = { "Content-Type": "application/json" };

export async function getProfile(): Promise<User> {
  return (await request("/api/users/me")).json();
}

export async function listConversations(
  offset: number,
): Promise<Conversation[]> {
  const query = `limit=${CONVERSATIONS_PAGE}&offset=${offset}`;
  return (await request(`/api/conversations?${query}`)).json();
}

export async function createConversation(title: string): Promise<Conversation> {
  const response = await request("/api/conversations", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ title }),
  });
  return response.json();
}

export async function deleteConversation(id: string): Promise<void> {
  await request(`/api/conversations/${id}`, { method: "DELETE" });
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
  signal: AbortSignal,
): AsyncGenerator<ReplyEvent> {
  const response = await request(
    `/api/conversations/${conversationId}/messages`,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({ content, model }),
      signal,
    },
  );
  if (response.body) yield* readEvents<ReplyEvent>(response.body);
}
