import { ShieldQuestion } from "lucide-react";
import { useState } from "react";
import { ApiError, toErrorKey } from "../api/errors";
import { answerApproval } from "../api/workspace";
import { useTexts } from "../i18n/language";
import { Diff } from "./Diff";

/** Вопрос агента. Исчезает сам, когда сервер пришлёт результат инструмента. */
export function ApprovalCard({ id, preview }: { id: string; preview: string }) {
  const t = useTexts();
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  async function answer(allowed: boolean) {
    setPending(true);
    setFailure(null);
    try {
      await answerApproval(id, allowed);
    } catch (error) {
      setFailure(error);
      setPending(false);
    }
  }

  const closed = failure instanceof ApiError && failure.status === 404;
  return (
    <section className="approval" aria-label={t.approval.waiting}>
      <p className="approval-title" role="status">
        <ShieldQuestion size={17} aria-hidden /> {t.approval.title}
      </p>
      <Diff text={preview} />
      <footer>
        {failure !== null && (
          <p className="form-error" role="alert">
            {closed ? t.approval.closed : t.errors[toErrorKey(failure)]}
          </p>
        )}
        <button
          type="button"
          className="approval-decline"
          disabled={pending || closed}
          onClick={() => answer(false)}
        >
          {t.approval.decline}
        </button>
        <button
          type="button"
          className="source-button"
          disabled={pending || closed}
          onClick={() => answer(true)}
        >
          {t.approval.allow}
        </button>
      </footer>
    </section>
  );
}
