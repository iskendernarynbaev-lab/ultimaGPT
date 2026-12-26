import { Download, X } from "lucide-react";
import { useEffect, useState } from "react";
import { downloadFile, readFile } from "../api/chat";
import { toErrorKey } from "../api/errors";
import { toCodeBlock } from "../chat/files";
import { useTexts } from "../i18n/language";
import type { ErrorKey } from "../i18n/ru";
import { Markdown } from "./Markdown";
import { Modal } from "./Modal";

interface Props {
  id: string;
  name: string;
  onClose: () => void;
}

/** Содержимое файла. Всегда показывается как текст, даже если это HTML. */
export function FileViewer({ id, name, onClose }: Props) {
  const t = useTexts();
  const [content, setContent] = useState<string | null>(null);
  const [error, setError] = useState<ErrorKey | null>(null);

  useEffect(() => {
    let current = true;
    readFile(id).then(
      (text) => current && setContent(text),
      (failure) => current && setError(describe(failure)),
    );
    return () => {
      current = false;
    };
  }, [id]);

  return (
    <Modal title={name} className="viewer" onClose={onClose}>
      <div className="viewer-actions">
        <button
          type="button"
          className="icon-button"
          aria-label={t.files.download(name)}
          title={t.files.download(name)}
          onClick={() =>
            downloadFile(id, name).catch((failure) =>
              setError(describe(failure)),
            )
          }
        >
          <Download size={17} />
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={t.files.close}
          title={t.files.close}
          onClick={onClose}
        >
          <X size={18} />
        </button>
      </div>
      {error && (
        <p className="settings-error" role="alert">
          {t.errors[error]}
        </p>
      )}
      {content !== null ? (
        <Markdown text={toCodeBlock(name, content)} />
      ) : (
        !error && <p className="settings-note">{t.chat.loading}</p>
      )}
    </Modal>
  );
}

function describe(error: unknown): ErrorKey {
  const key = toErrorKey(error);
  return key === "notFound" ? "fileNotFound" : key;
}
