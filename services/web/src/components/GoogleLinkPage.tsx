import { type FormEvent, useState } from "react";
import { ApiError, toErrorKey } from "../api/errors";
import { linkGoogle } from "../api/google";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { AuthStage } from "./AuthStage";

interface Props {
  linkToken: string;
  onSignedIn: () => Promise<void>;
  onCancel: () => void;
}

/** Email из Google занят аккаунтом с паролем: подтверждаем, что он свой. */
export function GoogleLinkPage({ linkToken, onSignedIn, onCancel }: Props) {
  const t = useTexts();
  const [error, setError] = useState<ErrorKey | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    try {
      await linkGoogle(linkToken, String(form.get("password")));
      await onSignedIn();
    } catch (failure) {
      setError(toLinkErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <AuthStage title={t.auth.linkTitle} lead={t.auth.linkLead}>
      <form className="glass auth-form" onSubmit={submit}>
        <label>
          {t.auth.password}
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            maxLength={128}
            required
            // biome-ignore lint/a11y/noAutofocus: единственное поле на странице
            autoFocus
          />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {t.errors[error]}
          </p>
        )}
        <button type="submit" className="pill" disabled={pending}>
          {t.auth.link}
        </button>
      </form>
      <button type="button" className="auth-switch" onClick={onCancel}>
        {t.auth.linkCancel}
      </button>
    </AuthStage>
  );
}

function toLinkErrorKey(error: unknown): ErrorKey {
  if (error instanceof ApiError) {
    if (error.status === 401) return "wrongPassword";
    if (error.status === 400) {
      return "linkExpired";
    }
  }
  return toErrorKey(error);
}
