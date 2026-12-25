import { LogOut, Plus, Search, Trash2, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import type { Conversation, User } from "../api/types";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { LanguageSwitch } from "./LanguageSwitch";
import { Logo } from "./Logo";

interface Props {
  user: User;
  conversations: Conversation[];
  currentId: string | undefined;
  hasMore: boolean;
  error: ErrorKey | null;
  open: boolean;
  onClose: () => void;
  onLoadMore: () => void;
  onRemove: (id: string) => Promise<void>;
  onLogout: () => void;
}

export function Sidebar(props: Props) {
  const { user, conversations, currentId, onClose } = props;
  const t = useTexts();
  const [query, setQuery] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const needle = query.trim().toLowerCase();
  const visible = conversations.filter((item) =>
    item.title.toLowerCase().includes(needle),
  );

  return (
    <>
      {props.open && (
        <button
          type="button"
          className="scrim"
          aria-label={t.sidebar.close}
          onClick={onClose}
        />
      )}
      <aside className={props.open ? "sidebar sidebar-open" : "sidebar"}>
        <div className="sidebar-top">
          <Logo />
          <LanguageSwitch />
          <button
            type="button"
            className="icon-button sidebar-close"
            aria-label={t.sidebar.close}
            onClick={onClose}
          >
            <X size={18} />
          </button>
        </div>
        <Link to="/" className="new-chat" onClick={onClose}>
          <Plus size={16} aria-hidden /> {t.sidebar.create}
        </Link>
        <label className="search">
          <Search size={15} aria-hidden />
          <input
            type="search"
            placeholder={t.sidebar.search}
            aria-label={t.sidebar.search}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <nav className="conversations" aria-label={t.sidebar.title}>
          <ul>
            {visible.map((item) => (
              <li
                key={item.id}
                className={item.id === currentId ? "current" : undefined}
              >
                <Link
                  to={`/c/${item.id}`}
                  title={item.title}
                  aria-current={item.id === currentId ? "page" : undefined}
                  onClick={onClose}
                >
                  {item.title}
                </Link>
                {confirming === item.id ? (
                  <button
                    // key: новая кнопка вместо прежней, иначе фокус не перейдёт.
                    key="confirm"
                    type="button"
                    className="confirm-delete"
                    onBlur={() => setConfirming(null)}
                    onClick={(event) => {
                      // Второй щелчок двойного клика – ещё не подтверждение.
                      if (event.detail > 1) return;
                      setConfirming(null);
                      void props.onRemove(item.id);
                    }}
                    // biome-ignore lint/a11y/noAutofocus: заменяет нажатую кнопку
                    autoFocus
                  >
                    {t.sidebar.confirmRemove}
                  </button>
                ) : (
                  <button
                    key="delete"
                    type="button"
                    className="icon-button delete"
                    aria-label={t.sidebar.remove(item.title)}
                    onClick={() => setConfirming(item.id)}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </li>
            ))}
          </ul>
          {props.error ? (
            <p className="sidebar-note" role="alert">
              {t.errors[props.error]}
            </p>
          ) : (
            visible.length === 0 && (
              <p className="sidebar-note">
                {needle ? t.sidebar.nothingFound : t.sidebar.empty}
              </p>
            )
          )}
          {(props.hasMore || props.error) && (
            <button
              type="button"
              className="load-more"
              onClick={props.onLoadMore}
            >
              {props.error ? t.sidebar.refresh : t.sidebar.more}
            </button>
          )}
        </nav>
        <div className="account">
          <span className="avatar" aria-hidden>
            {user.email[0]?.toUpperCase()}
          </span>
          <span className="account-email" title={user.email}>
            {user.email}
          </span>
          <button
            type="button"
            className="icon-button"
            aria-label={t.sidebar.logout}
            title={t.sidebar.logout}
            onClick={props.onLogout}
          >
            <LogOut size={16} />
          </button>
        </div>
      </aside>
    </>
  );
}
