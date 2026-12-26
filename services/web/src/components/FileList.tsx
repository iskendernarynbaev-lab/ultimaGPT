import { FileText, X } from "lucide-react";
import { useState } from "react";
import { downloadFile } from "../api/chat";
import type { Attachment } from "../api/types";
import type { TextFile } from "../chat/files";
import { useTexts } from "../i18n/language";

/** Файлы, которые ещё не отправлены: их можно убрать. */
export function DraftFiles({
  files,
  onRemove,
}: {
  files: TextFile[];
  onRemove: (id: string) => void;
}) {
  const t = useTexts();
  if (files.length === 0) return null;
  return (
    <ul className="files" aria-label={t.files.title}>
      {files.map((file) => (
        <li key={file.id} className="file">
          <FileLabel file={file} />
          <button
            type="button"
            aria-label={t.files.remove(file.name)}
            onClick={() => onRemove(file.id)}
          >
            <X size={14} />
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Файлы отправленного сообщения: их можно скачать. */
export function SentFiles({
  files,
  disabled,
}: {
  files: Attachment[];
  disabled: boolean;
}) {
  const t = useTexts();
  const [failed, setFailed] = useState<string | null>(null);
  if (files.length === 0) return null;

  async function download({ id, name }: Attachment) {
    setFailed(null);
    try {
      await downloadFile(id, name);
    } catch {
      setFailed(name);
    }
  }

  return (
    <>
      <ul className="files" aria-label={t.files.title}>
        {files.map((file) => (
          <li key={file.id}>
            {file.deleted ? (
              <span className="file file-deleted">
                <FileText size={15} aria-hidden />
                <span title={file.name}>{file.name}</span>
                <small>{t.files.deleted}</small>
              </span>
            ) : (
              <button
                type="button"
                className="file file-download"
                aria-label={t.files.download(file.name)}
                disabled={disabled}
                onClick={() => void download(file)}
              >
                <FileLabel file={file} />
              </button>
            )}
          </li>
        ))}
      </ul>
      {failed && (
        <p className="files-error" role="alert">
          {t.files.downloadFailed(failed)}
        </p>
      )}
    </>
  );
}

function FileLabel({
  file: { name, size },
}: {
  file: { name: string; size: number };
}) {
  const t = useTexts();
  return (
    <>
      <FileText size={15} aria-hidden />
      <span title={name}>{name}</span>
      <small>{t.files.size(size)}</small>
    </>
  );
}
