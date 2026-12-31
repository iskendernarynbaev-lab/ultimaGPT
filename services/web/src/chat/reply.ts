import type { Message, ReplyEvent, ToolCall } from "../api/types";

/** Применить событие к ответу. Повторяет то, как ответ собирает сервер. */
export function applyEvent(message: Message, event: ReplyEvent): Message {
  switch (event.type) {
    case "text_delta":
      return { ...message, content: message.content + event.text };
    case "tool_started": {
      // Текст до и после инструмента – разные реплики модели.
      const content = message.content && `${message.content.trimEnd()}\n\n`;
      const call = {
        id: event.tool_call_id,
        name: event.name,
        input: event.input,
        output: null,
        is_error: false,
        preview: null,
      };
      return { ...message, content, tool_calls: [...message.tool_calls, call] };
    }
    case "approval_requested": {
      const { approval_id, preview } = event;
      return updateCall(message, event.tool_call_id, { approval_id, preview });
    }
    case "tool_finished": {
      const { output, is_error } = event;
      return updateCall(message, event.tool_call_id, {
        output,
        is_error,
        approval_id: undefined,
      });
    }
    case "run_finished":
      return {
        ...message,
        status: "completed",
        stop_reason: event.stop_reason,
      };
    case "run_failed":
      return { ...message, status: "failed", failure: event.code };
    default:
      // Сервер может быть новее страницы: незнакомое событие не ошибка.
      return message;
  }
}

function updateCall(
  message: Message,
  id: string,
  changes: Partial<ToolCall>,
): Message {
  // С конца: некоторые модели повторяют id в разных шагах.
  const index = message.tool_calls.findLastIndex((call) => call.id === id);
  const calls = message.tool_calls.map((call, position) =>
    position === index ? { ...call, ...changes } : call,
  );
  return { ...message, tool_calls: calls };
}
