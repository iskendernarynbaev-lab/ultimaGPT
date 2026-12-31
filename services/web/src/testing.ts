import { vi } from "vitest";
import type { ModelCatalog, ReplyEvent } from "./api/types";

type Handler = (request: Request) => Response | Promise<Response>;

/** Подменить сеть: ключ – «МЕТОД /путь», параметры адреса не учитываются. */
export function fakeServer(handlers: Record<string, Handler>): Request[] {
  const requests: Request[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const { signal, ...rest } = init ?? {};
    const request = new Request(new URL(path, "http://ultima.test"), rest);
    requests.push(request.clone());
    const { pathname } = new URL(request.url);
    const handler = handlers[`${request.method} ${pathname}`];
    if (!handler) throw new Error(`Unexpected ${request.method} ${pathname}`);
    signal?.throwIfAborted();
    const response = await handler(request);
    return signal && response.body
      ? new Response(abortable(response.body, signal), response)
      : response;
  });
  return requests;
}

export function tokens(name: string, expiresIn = 900): Response {
  return Response.json({
    access_token: `access-${name}`,
    refresh_token: `refresh-${name}`,
    expires_in: expiresIn,
  });
}

/** Поток событий. Без завершения (open) сервер «думает» бесконечно. */
export function stream(events: ReplyEvent[], { open = false } = {}): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      const encoder = new TextEncoder();
      for (const event of events) {
        const text = `event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`;
        controller.enqueue(encoder.encode(text));
      }
      if (!open) controller.close();
    },
  });
  return new Response(body);
}

/** Настоящий fetch обрывает и чтение тела, подделка должна вести себя так же. */
function abortable(body: ReadableStream<Uint8Array>, signal: AbortSignal) {
  return new ReadableStream<Uint8Array>({
    async start(controller) {
      signal.addEventListener("abort", () => controller.error(signal.reason));
      const reader = body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (signal.aborted) return;
        if (done) return controller.close();
        controller.enqueue(value);
      }
    },
  });
}

/** jsdom не умеет navigator.locks: здесь одна вкладка, очередь простая. */
export function fakeLocks(): void {
  let queue: Promise<unknown> = Promise.resolve();
  vi.stubGlobal("navigator", {
    locks: {
      request: (_: string, task: () => Promise<unknown>) => {
        const result = queue.then(task);
        queue = result.catch(() => {});
        return result;
      },
    },
  });
}

export function modelCatalog(lastFour: string | null = null): ModelCatalog {
  return {
    default: "qwen",
    models: [
      { id: "qwen", name: "Qwen", context_window: 1000, key: null },
      {
        id: "claude",
        name: "Claude",
        context_window: 1_000_000,
        key: { provider: "anthropic", last_four: lastFour },
      },
    ],
  };
}

/** jsdom не умеет showModal. */
export function fakeDialogs(): void {
  HTMLDialogElement.prototype.showModal = function showModal() {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function close() {
    this.open = false;
  };
}

/** jsdom не рисует: без WebGL персонаж показывает запасной вид. */
export function fakeCanvas(): void {
  HTMLCanvasElement.prototype.getContext = () => null;
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
}
