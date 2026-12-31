import { FileText } from "lucide-react";
import { memo, useEffect, useState } from "react";
import type { Message } from "../api/types";
import { findSources } from "../chat/sources";
import { useTexts } from "../i18n/language";
import type { Texts } from "../i18n/ru";
import { SentFiles } from "./FileList";
import { Markdown } from "./Markdown";
import { ToolCallView } from "./ToolCallView";

// memo: во время ответа меняется только последнее сообщение.
export const MessageView = memo(function MessageView({
  message,
  answeredBy,
}: {
  message: Message;
  answeredBy?: string | undefined;
}) {
  const t = useTexts();
  if (message.role === "user") {
    return (
      <article className="message-user">
        <SentFiles
          files={message.attachments}
          disabled={message.status === "running"}
        />
        {message.content}
      </article>
    );
  }
  const running = message.status === "running";
  const calling = message.tool_calls.some((call) => call.output === null);
  // Ждём первое слово или продолжение после инструмента.
  const waiting =
    running &&
    !calling &&
    (message.content.trim() === "" ||
      (message.tool_calls.length > 0 && message.content.endsWith("\n\n")));
  const note = describeOutcome(message, t);
  return (
    <article className="message-assistant">
      {answeredBy && <p className="message-model">{answeredBy}</p>}
      {message.tool_calls.map((call, index) => (
        <ToolCallView
          // biome-ignore lint/suspicious/noArrayIndexKey: список только растёт, а id могут повторяться
          key={index}
          call={call}
          running={running}
        />
      ))}
      {message.content.trim() && <Markdown text={message.content} />}
      {waiting && <Thinking />}
      {!running && <Sources message={message} />}
      {note && <p className="message-note">{note}</p>}
    </article>
  );
});

function Sources({ message }: { message: Message }) {
  const t = useTexts();
  const sources = findSources(message);
  if (!sources) return null;
  const title = sources.cited ? t.chat.sources : t.chat.foundPages;
  return (
    <nav className="message-sources" aria-label={title}>
      <span>{title}</span>
      <ul>
        {sources.pages.map(({ title, url }) => (
          <li key={url}>
            <a href={url} target="_blank" rel="noopener noreferrer">
              <FileText size={13} aria-hidden /> {title}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function describeOutcome(
  { status, stop_reason, failure }: Message,
  t: Texts,
): string | undefined {
  const reasons: Record<string, string> = t.stopReasons;
  if (status === "cancelled") return t.chat.cancelled;
  if (status === "failed") {
    const failures: Record<string, string> = t.failures;
    return (failure && failures[failure]) || t.chat.failed;
  }
  return stop_reason ? reasons[stop_reason] : undefined;
}

/** Локальная модель может молчать полминуты: счётчик показывает, что всё живо. */
function Thinking() {
  const t = useTexts();
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(
      () => setSeconds((value) => value + 1),
      1000,
    );
    return () => window.clearInterval(timer);
  }, []);
  return (
    <p className="thinking">
      <span className="thinking-ring" aria-hidden />
      <span role="status">{t.chat.thinking}</span>
      {seconds >= 3 && <span aria-hidden>{t.chat.seconds(seconds)}</span>}
    </p>
  );
}
