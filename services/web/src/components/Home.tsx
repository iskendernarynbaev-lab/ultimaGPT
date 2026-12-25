import { useState } from "react";
import { toErrorKey } from "../api/errors";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Composer } from "./Composer";

interface Props {
  onStart: (content: string, model: string) => Promise<void>;
}

export function Home({ onStart }: Props) {
  const t = useTexts();
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorKey | null>(null);

  async function start(content: string, model: string) {
    setPending(true);
    setError(null);
    try {
      await onStart(content, model);
    } catch (failure) {
      setError(toErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <section className="home">
      <h1>{t.home.title}</h1>
      <p className="lead">{t.home.lead}</p>
      <Composer
        variant="hero"
        value={draft}
        onChange={setDraft}
        onSend={start}
        disabled={pending}
        placeholder={t.home.placeholder}
        suggestions={t.home.suggestions}
      />
      {error && (
        <p className="home-error" role="alert">
          {t.errors[error]}
        </p>
      )}
      <p className="home-hint">{t.home.hint}</p>
    </section>
  );
}
