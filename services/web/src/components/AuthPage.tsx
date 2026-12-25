import { type FormEvent, useState } from "react";
import { ApiError, toErrorKey } from "../api/errors";
import { login, register } from "../api/session";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { AuthStage } from "./AuthStage";
import { GoogleButton } from "./GoogleButton";

const PASSWORD_MIN_LENGTH = 12;

type Mode = "login" | "register";

interface Props {
  /** Почему не получился вход через Google. */
  notice: ErrorKey | null;
  onSignedIn: () => Promise<void>;
}

export function AuthPage({ notice, onSignedIn }: Props) {
  const t = useTexts();
  const [mode, setMode] = useState<Mode>("login");
  const [error, setError] = useState(notice);
  const [pending, setPending] = useState(false);
  const isLogin = mode === "login";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    setPending(true);
    setError(null);
    try {
      await (isLogin ? login : register)(email, password);
      await onSignedIn();
    } catch (failure) {
      setError(toAuthErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <AuthStage
      title={isLogin ? t.auth.loginTitle : t.auth.registerTitle}
      lead={isLogin ? t.auth.loginLead : t.auth.registerLead}
    >
      <form className="glass auth-form" onSubmit={submit}>
        <label>
          {t.auth.email}
          <input
            name="email"
            type="email"
            autoComplete="email"
            required
            // biome-ignore lint/a11y/noAutofocus: единственная форма на странице
            autoFocus
          />
        </label>
        <label>
          {t.auth.password}
          <input
            name="password"
            type="password"
            autoComplete={isLogin ? "current-password" : "new-password"}
            minLength={isLogin ? undefined : PASSWORD_MIN_LENGTH}
            maxLength={128}
            required
          />
          {!isLogin && (
            <small>{t.auth.passwordHint(PASSWORD_MIN_LENGTH)}</small>
          )}
        </label>
        {error && (
          <p className="form-error" role="alert">
            {t.errors[error]}
          </p>
        )}
        <button type="submit" className="pill" disabled={pending}>
          {isLogin ? t.auth.login : t.auth.register}
        </button>
        <GoogleButton />
      </form>
      <button
        type="button"
        className="auth-switch"
        onClick={() => {
          setMode(isLogin ? "register" : "login");
          setError(null);
        }}
      >
        {isLogin ? t.auth.toRegister : t.auth.toLogin}
      </button>
    </AuthStage>
  );
}

function toAuthErrorKey(error: unknown): ErrorKey {
  if (error instanceof ApiError) {
    if (error.status === 401) return "wrongCredentials";
    if (error.status === 409) return "emailTaken";
    if (error.status === 422) return "invalidCredentials";
  }
  return toErrorKey(error);
}
