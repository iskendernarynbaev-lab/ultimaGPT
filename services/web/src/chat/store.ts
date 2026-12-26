import { listMessages, MESSAGES_PAGE, sendMessage } from "../api/chat";
import { ApiError, toErrorKey } from "../api/errors";
import type { Attachment, Message } from "../api/types";
import type { ErrorKey } from "../i18n/ru";
import type { TextFile } from "./files";
import { applyEvent } from "./reply";

const RENDER_INTERVAL_MS = 40;
const POLL_INTERVAL_MS = 1500;
const BUSY_RETRIES = 4;
const BUSY_DELAY_MS = 400;

export interface ChatState {
  load: "loading" | "ready" | "error";
  messages: Message[];
  hasEarlier: boolean;
  /** Ответ идёт в этой вкладке, и его можно остановить. */
  streaming: boolean;
  error: ErrorKey | null;
}

const EMPTY: ChatState = {
  load: "loading",
  messages: [],
  hasEarlier: false,
  streaming: false,
  error: null,
};

/**
 * Сообщения открытых диалогов. Живёт вне компонентов, чтобы ответ продолжался,
 * когда пользователь переключился на другой диалог.
 */
export class ChatStore {
  private readonly chats = new Map<string, ChatState>();
  private readonly streams = new Map<string, AbortController>();
  private readonly polls = new Map<string, number>();
  private readonly listeners = new Set<() => void>();
  private notifyTimer: number | undefined;

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  get(id: string): ChatState {
    return this.chats.get(id) ?? EMPTY;
  }

  /** Только что созданный диалог: загружать нечего. */
  addEmpty(id: string): void {
    this.update(id, { ...EMPTY, load: "ready" });
  }

  async open(id: string): Promise<void> {
    if (this.streams.has(id)) return;
    // Уже загруженное остаётся на экране, пока обновляется.
    if (this.get(id).load !== "ready") this.update(id, { load: "loading" });
    try {
      const messages = await listMessages(id);
      if (this.streams.has(id)) return;
      this.update(id, {
        load: "ready",
        messages,
        hasEarlier: messages.length === MESSAGES_PAGE,
        error: null,
      });
      this.pollWhileRunning(id);
    } catch (error) {
      if (this.streams.has(id)) return;
      this.update(id, { load: "error", error: toErrorKey(error) });
    }
  }

  async loadEarlier(id: string): Promise<void> {
    const before = this.get(id).messages[0]?.position;
    if (before === undefined) return;
    try {
      const earlier = await listMessages(id, before);
      const { messages } = this.get(id);
      // Пока ждали, список могли перечитать или уже дополнить.
      if (messages[0]?.position !== before) return;
      this.update(id, {
        messages: [...earlier, ...messages],
        hasEarlier: earlier.length === MESSAGES_PAGE,
      });
    } catch (error) {
      this.update(id, { error: toErrorKey(error) });
    }
  }

  /** Вернуть false, если сервер не принял сообщение: текст нужно вернуть в поле. */
  async send(
    id: string,
    content: string,
    model: string,
    files: TextFile[] = [],
  ): Promise<boolean> {
    if (this.streams.has(id)) return false;
    const controller = new AbortController();
    this.streams.set(id, controller);
    let answer: Message = { ...draft("assistant", ""), model };
    let accepted = false;
    // Содержимое файлов на экране не нужно, в памяти его не держим.
    const attachments = files.map(({ id, name, size }) => ({
      id,
      name,
      size,
      deleted: false,
    }));
    // running, пока сервер не сообщит, под какими id сохранил файлы.
    const question: Message = {
      ...draft("user", content),
      status: "running",
      attachments,
    };
    this.update(id, {
      streaming: true,
      error: null,
      load: "ready",
      messages: [...this.get(id).messages, question, answer],
    });

    try {
      const events = this.sendWhenFree(
        id,
        content,
        model,
        files,
        controller.signal,
      );
      for await (const event of events) {
        accepted = true;
        if (event.type === "reply_started")
          this.confirmQuestion(id, question.id, event.attachments);
        answer = applyEvent(answer, event);
        this.replaceLast(id, answer);
      }
      // Поток закончился без итога: сервер остановился посреди ответа.
      if (answer.status === "running") answer = { ...answer, status: "failed" };
    } catch (error) {
      if (controller.signal.aborted) {
        accepted = true;
        answer = { ...answer, status: "cancelled" };
      } else {
        answer = { ...answer, status: "failed" };
        if (!accepted) this.update(id, { error: toErrorKey(error) });
      }
    } finally {
      this.streams.delete(id);
      if (this.chats.has(id)) {
        if (accepted) this.replaceLast(id, answer);
        else this.update(id, { messages: this.get(id).messages.slice(0, -2) });
        this.update(id, { streaming: false });
      }
    }
    return accepted;
  }

  stop(id: string): void {
    this.streams.get(id)?.abort();
  }

  remove(id: string): void {
    this.stop(id);
    window.clearTimeout(this.polls.get(id));
    this.chats.delete(id);
    this.notify();
  }

  dispose(): void {
    for (const id of [...this.chats.keys()]) this.remove(id);
    window.clearTimeout(this.notifyTimer);
  }

  /** После «Стоп» сервер ещё мгновение сохраняет прошлый ответ и отвечает 409. */
  private async *sendWhenFree(
    id: string,
    content: string,
    model: string,
    files: TextFile[],
    signal: AbortSignal,
  ) {
    for (let attempt = 0; ; attempt++) {
      try {
        yield* sendMessage(id, content, model, files, signal);
        return;
      } catch (error) {
        const busy = error instanceof ApiError && error.status === 409;
        if (!busy || attempt === BUSY_RETRIES) throw error;
        await delay(BUSY_DELAY_MS);
        signal.throwIfAborted();
      }
    }
  }

  /** Ответ идёт в другой вкладке: событий здесь нет, поэтому перечитываем. */
  private pollWhileRunning(id: string): void {
    window.clearTimeout(this.polls.get(id));
    if (this.get(id).messages.at(-1)?.status !== "running") return;
    const timer = window.setTimeout(() => {
      if (this.chats.has(id)) void this.open(id);
    }, POLL_INTERVAL_MS);
    this.polls.set(id, timer);
  }

  private confirmQuestion(
    id: string,
    messageId: string,
    attachments: Attachment[],
  ): void {
    if (!this.chats.has(id)) return;
    const messages = this.get(id).messages.map((message) =>
      message.id === messageId
        ? { ...message, attachments, status: "completed" as const }
        : message,
    );
    this.update(id, { messages });
  }

  private replaceLast(id: string, message: Message): void {
    // Диалог могли удалить, пока шёл ответ.
    if (!this.chats.has(id)) return;
    const { messages } = this.get(id);
    this.update(id, { messages: [...messages.slice(0, -1), message] });
  }

  private update(id: string, changes: Partial<ChatState>): void {
    this.chats.set(id, { ...this.get(id), ...changes });
    this.notify();
  }

  /** Не чаще 25 раз в секунду: перерисовывать на каждый токен дорого. */
  private notify(): void {
    this.notifyTimer ??= window.setTimeout(() => {
      this.notifyTimer = undefined;
      for (const listener of this.listeners) listener();
    }, RENDER_INTERVAL_MS);
  }
}

function draft(role: Message["role"], content: string): Message {
  return {
    id: crypto.randomUUID(),
    role,
    status: role === "user" ? "completed" : "running",
    content,
    attachments: [],
    model: null,
    tool_calls: [],
    stop_reason: null,
    created_at: new Date().toISOString(),
  };
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}
