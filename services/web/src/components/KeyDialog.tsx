import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { ApiError, toErrorKey } from "../api/errors";
import { deleteKey, saveKey } from "../api/models";
import type { Provider } from "../api/types";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";

const KEY_PAGES: Record<Provider, string> = {
  anthropic: "https://platform.claude.com/settings/keys",
};

interface Props {
  provider: Provider;
  lastFour: string | null;
  onSaved: () => Promise<void>;
  onRemoved: () => Promise<void>;
  onClose: () => void;
}

export function KeyDialog(props: Props) {
  const { provider, lastFour, onClose } = props;
  const t = useTexts();
  const title = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [key, setKey] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorKey | null>(null);

  // showModal, а не open: браузер сам удержит фокус внутри окна и вернёт его.
  useEffect(() => dialog.current?.showModal(), []);

  async function run(action: () => Promise<void>, done: () => Promise<void>) {
    setPending(true);
    setError(null);
    try {
      await action();
      await done();
      onClose();
    } catch (failure) {
      setError(describe(failure));
      setPending(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    void run(() => saveKey(provider, key.trim()), props.onSaved);
  }

  return (
    <dialog
      ref={dialog}
      className="key-dialog glass"
      aria-labelledby={title}
      onClose={onClose}
    >
      <form className="auth-form" onSubmit={save}>
        <h2 id={title}>{t.key.title[provider]}</h2>
        <p>{t.key.lead[provider]}</p>
        <label>
          {t.key.label}
          <input
            type="password"
            autoComplete="off"
            spellCheck={false}
            required
            maxLength={500}
            placeholder={lastFour ? `•••• ${lastFour}` : undefined}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <small>{t.key.storage}</small>
        </label>
        {error && (
          <p className="form-error" role="alert">
            {t.errors[error]}
          </p>
        )}
        <button
          type="submit"
          className="pill"
          disabled={pending || key.trim() === ""}
        >
          {pending ? t.key.pending : lastFour ? t.key.replace : t.key.save}
        </button>
        <div className="key-actions">
          <a
            href={KEY_PAGES[provider]}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t.key.where}
          </a>
          {lastFour && (
            <button
              type="button"
              disabled={pending}
              onClick={() => run(() => deleteKey(provider), props.onRemoved)}
            >
              {t.key.remove}
            </button>
          )}
          <button type="button" onClick={onClose}>
            {t.key.cancel}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function describe(error: unknown): ErrorKey {
  if (!(error instanceof ApiError)) return toErrorKey(error);
  if (error.code === "provider_unavailable") return "providerUnavailable";
  return error.status === 422 ? "keyRejected" : toErrorKey(error);
}
