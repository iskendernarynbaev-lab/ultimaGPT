import { Menu } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useMatch, useNavigate } from "react-router";
import {
  CONVERSATIONS_PAGE,
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
} from "../api/chat";
import { CONFLUENCE_RETURN_PATH } from "../api/confluence";
import { ApiError, toErrorKey } from "../api/errors";
import type { Conversation, User } from "../api/types";
import type { TextFile } from "../chat/files";
import { ChatStore } from "../chat/store";
import { toTitle } from "../chat/title";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { AgentPages } from "./AgentPages";
import { Aurora } from "./Aurora";
import { Chat } from "./Chat";
import { Home } from "./Home";
import { ModelsProvider } from "./ModelsProvider";
import { Settings } from "./Settings";
import { Sidebar } from "./Sidebar";
import { useAgents } from "./useAgents";

interface Props {
  user: User;
  onLogout: () => void;
}

export function Workspace({ user, onLogout }: Props) {
  const t = useTexts();
  const [store] = useState(() => new ChatStore());
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [listError, setListError] = useState<ErrorKey | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const navigate = useNavigate();
  const currentId = useMatch("/c/:id")?.params.id;
  const settings = useMatch("/settings/:tab?");
  const connecting = useMatch(CONFLUENCE_RETURN_PATH) !== null;
  const inAgents = useMatch("/agents/*") !== null;
  const agents = useAgents();
  const inSettings = settings !== null || connecting;
  // Растёт, когда диалог удалили в боковом списке: настройки перечитают своё.
  const [removals, setRemovals] = useState(0);

  const loadMore = useCallback(async (offset: number) => {
    try {
      const page = await listConversations(offset);
      setListError(null);
      setHasMore(page.length === CONVERSATIONS_PAGE);
      // Новые диалоги сдвигают страницы, поэтому повторы отбрасываем.
      setConversations((known) => {
        const ids = new Set(known.map((item) => item.id));
        return [...known, ...page.filter((item) => !ids.has(item.id))];
      });
    } catch (error) {
      setListError(toErrorKey(error));
    }
  }, []);

  useEffect(() => {
    void loadMore(0);
    return () => store.dispose();
  }, [loadMore, store]);

  const [older, setOlder] = useState<Conversation | null>(null);
  const listed = conversations.find((item) => item.id === currentId);
  const current = listed ?? (older?.id === currentId ? older : undefined);

  // Старый диалог, открытый по ссылке: в загруженной части списка его нет.
  const missingId = hasMore && !listed ? currentId : undefined;
  useEffect(() => {
    if (!missingId) return;
    // Без названия диалог всё равно откроется, а об ошибке сообщит сам чат.
    getConversation(missingId).then(setOlder, () => {});
  }, [missingId]);
  useEffect(() => {
    const page = inSettings
      ? t.settings.title
      : inAgents
        ? t.agents.title
        : current?.title;
    document.title = page ? `${page} – ultimaGPT` : "ultimaGPT";
  }, [current, inSettings, inAgents, t]);

  async function start(
    content: string,
    model: string,
    files: TextFile[],
    agentId: string | null = null,
  ): Promise<void> {
    const conversation = await createConversation(toTitle(content), agentId);
    setConversations((known) => [conversation, ...known]);
    store.addEmpty(conversation.id);
    void navigate(`/c/${conversation.id}`);
    void store.send(conversation.id, content, model, files);
  }

  async function remove(id: string): Promise<void> {
    // Иначе сервер продолжал бы писать ответ в удалённый диалог.
    store.stop(id);
    try {
      await deleteConversation(id);
    } catch (error) {
      const gone = error instanceof ApiError && error.status === 404;
      if (!gone) {
        setListError(toErrorKey(error));
        return;
      }
    }
    setConversations((known) => known.filter((item) => item.id !== id));
    if (id === currentId) void navigate("/");
    store.remove(id);
    setRemovals((count) => count + 1);
  }

  /** Диалоги уже удалены на странице настроек, при null – все. */
  function forget(ids: string[] | null) {
    const gone = new Set(ids ?? conversations.map(({ id }) => id));
    for (const id of gone) store.remove(id);
    const left = conversations.filter(({ id }) => !gone.has(id));
    setConversations(left);
    void loadMore(left.length);
  }

  return (
    <div className="shell">
      <Sidebar
        user={user}
        conversations={conversations}
        agents={agents.list ?? []}
        currentId={currentId}
        hasMore={hasMore}
        error={listError}
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        onLoadMore={() => loadMore(conversations.length)}
        onRemove={remove}
        onLogout={onLogout}
      />
      <main className="panel">
        <Aurora dimmed={currentId !== undefined || inSettings || inAgents} />
        <button
          type="button"
          className="icon-button menu-button"
          aria-label={t.sidebar.open}
          onClick={() => setMenuOpen(true)}
        >
          <Menu size={20} />
        </button>
        <ModelsProvider>
          {currentId ? (
            <Chat
              key={currentId}
              id={currentId}
              title={current?.title}
              agent={agents.list?.find(({ id }) => id === current?.agent_id)}
              store={store}
            />
          ) : inSettings ? (
            <Settings
              key={removals}
              tab={connecting ? "sources" : settings?.params.tab}
              onConversationsRemoved={forget}
            />
          ) : inAgents ? (
            <AgentPages agents={agents} onStart={start} />
          ) : (
            <Home onStart={start} />
          )}
        </ModelsProvider>
      </main>
    </div>
  );
}
