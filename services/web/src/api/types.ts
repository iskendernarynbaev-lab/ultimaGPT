export interface User {
  id: string;
  email: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
}

/** Провайдеры, к которым подключают свой ключ. */
export type Provider = "anthropic";

export interface Model {
  id: string;
  name: string;
  context_window: number;
  /** null: ключ не нужен. last_four = null: ключ ещё не подключён. */
  key: { provider: Provider; last_four: string | null } | null;
}

export interface ModelCatalog {
  default: string;
  models: Model[];
}

export type MessageStatus = "running" | "completed" | "cancelled" | "failed";

export interface ToolCall {
  id: string;
  name: string;
  input: unknown;
  output: string | null;
  is_error: boolean;
}

export interface Message {
  id: string;
  /** Нет у сообщений, которые ещё не перечитаны с сервера. */
  position?: number;
  role: "user" | "assistant";
  status: MessageStatus;
  content: string;
  /** Кто ответил. Нет у вопросов и у старых ответов. */
  model: string | null;
  /** Причина неудачи. Известна только в той вкладке, где шёл ответ. */
  failure?: string;
  tool_calls: ToolCall[];
  stop_reason: string | null;
  created_at: string;
}

/** События ответа. Их описание на сервере: api/services/chat.py и api/harness/events.py. */
export type ReplyEvent =
  | { type: "reply_started"; user_message_id: string; message_id: string }
  | { type: "text_delta"; text: string }
  | { type: "tool_started"; tool_call_id: string; name: string; input: unknown }
  | {
      type: "tool_finished";
      tool_call_id: string;
      output: string;
      is_error: boolean;
    }
  | { type: "run_finished"; stop_reason: string }
  | { type: "run_failed"; code: string; message: string };
