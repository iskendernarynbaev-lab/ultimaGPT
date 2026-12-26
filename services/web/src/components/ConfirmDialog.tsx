import { useState } from "react";
import { toErrorKey } from "../api/errors";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Modal } from "./Modal";

interface Props {
  title: string;
  text: string;
  /** Текст кнопки, по умолчанию «Удалить». */
  submit?: string;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}

export function ConfirmDialog({
  title,
  text,
  submit,
  onConfirm,
  onClose,
}: Props) {
  const t = useTexts();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ErrorKey | null>(null);

  async function confirm() {
    setPending(true);
    setError(null);
    try {
      await onConfirm();
      onClose();
    } catch (failure) {
      setError(toErrorKey(failure));
      setPending(false);
    }
  }

  return (
    <Modal
      title={title}
      className="key-dialog confirm-dialog glass"
      onClose={onClose}
    >
      <p>{text}</p>
      {error && (
        <p className="form-error" role="alert">
          {t.errors[error]}
        </p>
      )}
      <div className="confirm-actions">
        <button type="button" onClick={onClose}>
          {t.settings.confirm.cancel}
        </button>
        <button
          type="button"
          className="pill pill-danger"
          disabled={pending}
          onClick={confirm}
        >
          {pending
            ? t.settings.confirm.pending
            : (submit ?? t.settings.confirm.submit)}
        </button>
      </div>
    </Modal>
  );
}
