import type { ErrorKey } from "../i18n/ru";

export class ApiError extends Error {
  readonly status: number;
  /** Тело ответа, если это JSON. */
  readonly body: unknown;

  constructor(status: number, body: unknown = null) {
    super(`Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }

  /** Код причины, если сервис его прислал. */
  get code(): string | undefined {
    const { code } = (this.body ?? {}) as { code?: unknown };
    return typeof code === "string" ? code : undefined;
  }
}

/** Сессия закончилась: нужно войти заново. */
export class SignedOutError extends Error {
  constructor() {
    super("Signed out");
    this.name = "SignedOutError";
  }
}

/** Вид ошибки. Текст на нужном языке выбирается при показе. */
export function toErrorKey(error: unknown): ErrorKey {
  if (error instanceof SignedOutError) {
    return "signedOut";
  }
  if (error instanceof ApiError) {
    switch (error.status) {
      case 404:
        return "notFound";
      case 409:
        return "busy";
      case 422:
        return "rejected";
      default:
        return "unavailable";
    }
  }
  return "offline";
}
