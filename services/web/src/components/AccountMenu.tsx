import {
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  Globe,
  LogOut,
  Settings,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import {
  LANGUAGES,
  setLanguage,
  useLanguage,
  useTexts,
} from "../i18n/language";
import { useMenu } from "./useMenu";

interface Props {
  email: string;
  /** Открыта страница: на телефоне пора закрыть боковой список. */
  onNavigate: () => void;
  onLogout: () => void;
}

export function AccountMenu({ email, onNavigate, onLogout }: Props) {
  const t = useTexts();
  const language = useLanguage();
  const { open, setOpen, close, root, trigger } = useMenu<HTMLDivElement>();
  const [choosingLanguage, setChoosingLanguage] = useState(false);

  function follow() {
    setOpen(false);
    onNavigate();
  }

  return (
    <div className="account" ref={root}>
      {open && (
        <div className="account-menu">
          <p title={email}>{email}</p>
          <ul>
            <li>
              <Link to="/settings/conversations" onClick={follow}>
                <Settings size={17} aria-hidden /> {t.settings.title}
              </Link>
            </li>
            <li>
              <Link to="/settings/sources" onClick={follow}>
                <Database size={17} aria-hidden /> {t.settings.sources}
              </Link>
            </li>
            <li>
              <button
                type="button"
                aria-expanded={choosingLanguage}
                onClick={() => setChoosingLanguage(!choosingLanguage)}
              >
                <Globe size={17} aria-hidden /> {t.sidebar.language}
                <small>
                  {LANGUAGES.find(({ code }) => code === language)?.name}
                </small>
                <ChevronRight size={15} aria-hidden />
              </button>
              {choosingLanguage && (
                <ul className="account-languages">
                  {LANGUAGES.map(({ code, name }) => (
                    <li key={code}>
                      <button
                        type="button"
                        lang={code}
                        aria-pressed={code === language}
                        onClick={() => {
                          setLanguage(code);
                          setChoosingLanguage(false);
                          close();
                        }}
                      >
                        {name}
                        {code === language && <Check size={15} aria-hidden />}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </li>
            <li className="account-separated">
              <button type="button" onClick={onLogout}>
                <LogOut size={17} aria-hidden /> {t.sidebar.logout}
              </button>
            </li>
          </ul>
        </div>
      )}
      <button
        ref={trigger}
        type="button"
        className="account-button"
        aria-expanded={open}
        aria-label={t.sidebar.account(email)}
        onClick={() => {
          setChoosingLanguage(false);
          setOpen(!open);
        }}
      >
        <span className="avatar" aria-hidden>
          {email[0]?.toUpperCase()}
        </span>
        <span className="account-name">{email.split("@")[0]}</span>
        <ChevronDown size={16} aria-hidden />
      </button>
    </div>
  );
}
