import { Menu } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useMatch, useNavigate } from "react-router";
import {
  CONVERSATIONS_PAGE,
  createConversation,
  deleteConversation,
  listConversations,
} from "../api/chat";
import { ApiError, toErrorKey } from "../api/errors";
import type { Conversation, User } from "../api/types";
import { ChatStore } from "../chat/store";
import { toTitle } from "../chat/title";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Aurora } from "./Aurora";
import { Chat } from "./Chat";
import { Home } from "./Home";
import { ModelsProvider } from "./ModelsProvider";
import { Sidebar } from "./Sidebar";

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

  const current = conversations.find((item) => item.id === currentId);
  useEffect(() => {
    document.title = current ? `${current.title} – ultimaGPT` : "ultimaGPT";
  }, [current]);

  async function start(content: string, model: string): Promise<void> {
    const conversation = await createConversation(toTitle(content));
    setConversations((known) => [conversation, ...known]);
    store.addEmpty(conversation.id);
    void navigate(`/c/${conversation.id}`);
    void store.send(conversation.id, content, model);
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
  }

  return (
    <div className="shell">
      <Sidebar
        user={user}
        conversations={conversations}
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
        <Aurora dimmed={currentId !== undefined} />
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
              store={store}
            />
          ) : (
            <Home onStart={start} />
          )}
        </ModelsProvider>
      </main>
    </div>
  );
}
