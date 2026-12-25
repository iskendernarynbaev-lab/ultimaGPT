import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { getProfile } from "./api/chat";
import { ApiError, SignedOutError, toErrorKey } from "./api/errors";
import {
  finishGoogleSignIn,
  GOOGLE_RETURN_PATH,
  GoogleAttemptError,
  GoogleCancelledError,
  GoogleLinkRequiredError,
} from "./api/google";
import { hasSession, logout, watchSession } from "./api/session";
import type { User } from "./api/types";
import { Aurora } from "./components/Aurora";
import { AuthPage } from "./components/AuthPage";
import { GoogleLinkPage } from "./components/GoogleLinkPage";
import { Workspace } from "./components/Workspace";
import { useTexts } from "./i18n/language";
import type { ErrorKey } from "./i18n/ru";

const SIGNED_OUT = { state: "signed-out", notice: null } as const;

type Account =
  | { state: "loading" }
  | { state: "signed-out"; notice: ErrorKey | null }
  | { state: "google-link"; linkToken: string }
  | { state: "unavailable"; error: ErrorKey }
  | { state: "signed-in"; user: User };

export function App() {
  const t = useTexts();
  const [account, setAccount] = useState<Account>({ state: "loading" });

  const loadProfile = useCallback(async () => {
    if (!hasSession()) {
      setAccount(SIGNED_OUT);
      return;
    }
    try {
      setAccount({ state: "signed-in", user: await getProfile() });
    } catch (error) {
      setAccount(
        error instanceof SignedOutError
          ? SIGNED_OUT
          : { state: "unavailable", error: toErrorKey(error) },
      );
    }
  }, []);

  const location = useLocation();
  const navigate = useNavigate();
  // Код от Google одноразовый, а в режиме разработки React запускает эффект дважды.
  const opened = useRef(false);

  const open = useCallback(async () => {
    if (location.pathname !== GOOGLE_RETURN_PATH) return loadProfile();
    // Сразу убираем код из адреса и истории браузера.
    void navigate("/", { replace: true });
    try {
      await finishGoogleSignIn(location.search);
    } catch (error) {
      if (error instanceof GoogleLinkRequiredError) {
        setAccount({ state: "google-link", linkToken: error.linkToken });
        return;
      }
      if (!hasSession()) {
        setAccount({ state: "signed-out", notice: toGoogleErrorKey(error) });
        return;
      }
    }
    await loadProfile();
  }, [location, navigate, loadProfile]);

  useEffect(() => {
    const unwatch = watchSession(() => setAccount(SIGNED_OUT));
    if (!opened.current) {
      opened.current = true;
      void open();
    }
    return unwatch;
  }, [open]);

  switch (account.state) {
    case "loading":
      return <div className="stage" aria-busy="true" />;
    case "signed-out":
      return <AuthPage notice={account.notice} onSignedIn={loadProfile} />;
    case "google-link":
      return (
        <GoogleLinkPage
          linkToken={account.linkToken}
          onSignedIn={loadProfile}
          onCancel={() => setAccount(SIGNED_OUT)}
        />
      );
    case "unavailable":
      return (
        <main className="stage">
          <Aurora />
          <div className="notice-card">
            <p>{t.errors[account.error]}</p>
            <button type="button" className="pill" onClick={loadProfile}>
              {t.retry}
            </button>
          </div>
        </main>
      );
    case "signed-in":
      return (
        // key: у другого пользователя всё начинается с чистого листа.
        <Workspace
          key={account.user.id}
          user={account.user}
          // Сеть могла пропасть, но в этой вкладке выход уже выполнен.
          onLogout={() => void logout().catch(() => {})}
        />
      );
  }
}

function toGoogleErrorKey(error: unknown): ErrorKey | null {
  if (error instanceof GoogleCancelledError) return null;
  if (error instanceof GoogleAttemptError) {
    return "googleInterrupted";
  }
  if (error instanceof ApiError) {
    if (error.status === 401) return "accountDisabled";
    if (error.status === 400) {
      return "googleRejected";
    }
    if (error.status === 502) {
      return "googleUnavailable";
    }
  }
  return toErrorKey(error);
}
