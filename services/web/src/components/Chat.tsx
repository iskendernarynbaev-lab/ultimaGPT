import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { Link } from "react-router";
import type { Agent } from "../api/agents";
import type { Message } from "../api/types";
import { type TextFile, totalSize } from "../chat/files";
import { useModels } from "../chat/models";
import type { ChatStore } from "../chat/store";
import { useTexts } from "../i18n/language";
import { AgentAvatar } from "./AgentAvatar";
import { Composer } from "./Composer";
import { MessageView } from "./MessageView";

const STICK_DISTANCE = 80;

interface Props {
  id: string;
  title: string | undefined;
  /** Кто отвечает. Нет у обычных диалогов. */
  agent: Agent | undefined;
  store: ChatStore;
}

export function Chat({ id, title, agent, store }: Props) {
  const t = useTexts();
  const chat = useSyncExternalStore(store.subscribe, () => store.get(id));
  const { catalog } = useModels();
  const [draft, setDraft] = useState("");
  const [files, setFiles] = useState<TextFile[]>([]);
  const scroller = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const heightBefore = useRef<number | null>(null);

  useEffect(() => {
    void store.open(id);
  }, [store, id]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: реагируем на новые сообщения
  useLayoutEffect(() => {
    const element = scroller.current;
    if (!element) return;
    if (heightBefore.current !== null) {
      // Ранние сообщения добавились сверху: удерживаем то, что читает человек.
      element.scrollTop += element.scrollHeight - heightBefore.current;
      heightBefore.current = null;
    } else if (atBottom.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [chat.messages]);

  async function send(content: string, model: string, attached: TextFile[]) {
    atBottom.current = true;
    setDraft("");
    setFiles([]);
    const accepted = await store.send(id, content, model, attached);
    // Не затираем то, что успели написать за это время.
    if (accepted) return;
    setDraft((current) => current || content);
    setFiles((current) => (current.length ? current : attached));
  }

  async function loadEarlier() {
    heightBefore.current = scroller.current?.scrollHeight ?? null;
    await store.loadEarlier(id);
  }

  /** Имя модели над ответом, если до этого в диалоге отвечала другая. */
  function newModelName(messages: Message[], index: number) {
    const model = messages[index]?.model;
    const previous = messages.findLast(
      (message, position) => position < index && message.model,
    )?.model;
    if (!model || !previous || model === previous) return undefined;
    return catalog?.models.find(({ id }) => id === model)?.name ?? model;
  }

  const answering = chat.messages.at(-1)?.status === "running";

  return (
    <section className="chat">
      <header className="chat-header">
        {agent && (
          <Link
            to={`/agents/${agent.id}/edit`}
            className="chat-agent"
            aria-label={t.agents.agent(agent.name)}
          >
            <AgentAvatar color={agent.color} /> {agent.name}
          </Link>
        )}
        <h1>{title ?? t.chat.untitled}</h1>
      </header>
      <div
        ref={scroller}
        className="chat-scroll"
        onScroll={({ currentTarget: element }) => {
          const below =
            element.scrollHeight - element.scrollTop - element.clientHeight;
          atBottom.current = below < STICK_DISTANCE;
        }}
      >
        <div className="thread">
          {chat.hasEarlier && (
            <button type="button" className="load-more" onClick={loadEarlier}>
              {t.chat.earlier}
            </button>
          )}
          {chat.load === "loading" && (
            <p className="thread-note">{t.chat.loading}</p>
          )}
          {chat.load === "ready" && chat.messages.length === 0 && (
            <p className="thread-note">{t.chat.empty}</p>
          )}
          {chat.messages.map((message, index) => (
            <MessageView
              key={message.id}
              message={message}
              answeredBy={newModelName(chat.messages, index)}
            />
          ))}
        </div>
      </div>
      <div className="chat-footer">
        {chat.error && (
          <p className="chat-error" role="alert">
            {t.errors[chat.error]}
            {chat.load === "error" && (
              <button type="button" onClick={() => void store.open(id)}>
                {t.retry}
              </button>
            )}
          </p>
        )}
        <Composer
          variant="chat"
          value={draft}
          onChange={setDraft}
          files={files}
          onFilesChange={setFiles}
          onSend={send}
          onStop={chat.streaming ? () => store.stop(id) : undefined}
          usedModel={chat.messages.findLast(({ model }) => model)?.model}
          agentModel={agent?.model}
          historyLength={chat.messages.reduce(
            (sum, { content, attachments }) =>
              sum +
              content.length +
              totalSize(attachments.filter(({ deleted }) => !deleted)),
            0,
          )}
          disabled={chat.load !== "ready" || answering}
          placeholder={t.chat.placeholder}
        />
      </div>
    </section>
  );
}
