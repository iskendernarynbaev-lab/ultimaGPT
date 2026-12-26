import { Download } from "lucide-react";
import { useState } from "react";
import { Link, NavLink } from "react-router";
import {
  CONVERSATIONS_PAGE,
  deleteConversations,
  deleteFiles,
  downloadFile,
  FILES_PAGE,
  listConversations,
  listFiles,
} from "../api/chat";
import type { StoredFile } from "../api/types";
import { useLanguage, useTexts } from "../i18n/language";
import { FileViewer } from "./FileViewer";
import { ManagedList } from "./ManagedList";
import { SourcesTab } from "./SourcesTab";

interface Props {
  tab: string | undefined;
  /** ids удалённых диалогов, null – удалены все. */
  onConversationsRemoved: (ids: string[] | null) => void;
}

export function Settings({ tab, onConversationsRemoved }: Props) {
  const t = useTexts();
  return (
    <section className="settings">
      <header>
        <h1>{t.settings.title}</h1>
        <nav className="tabs" aria-label={t.settings.title}>
          <NavLink to="/settings/conversations">
            {t.settings.conversations}
          </NavLink>
          <NavLink to="/settings/files">{t.settings.files}</NavLink>
          <NavLink to="/settings/sources">{t.settings.sources}</NavLink>
        </nav>
      </header>
      {tab === "files" ? (
        <FilesTab />
      ) : tab === "sources" ? (
        <SourcesTab />
      ) : (
        <ConversationsTab onRemoved={onConversationsRemoved} />
      )}
    </section>
  );
}

function ConversationsTab({
  onRemoved,
}: {
  onRemoved: Props["onConversationsRemoved"];
}) {
  const t = useTexts();
  const formatDate = useDateFormat();
  return (
    <ManagedList
      pageSize={CONVERSATIONS_PAGE}
      load={listConversations}
      remove={async (items) => {
        const ids = items?.map(({ id }) => id) ?? null;
        await deleteConversations(ids);
        onRemoved(ids);
      }}
      nameOf={({ title }) => title}
      renderItem={({ id, title, created_at, file_count }) => (
        <>
          <Link to={`/c/${id}`} title={title}>
            {title}
          </Link>
          <small>
            {formatDate(created_at)}
            {file_count > 0 && ` · ${t.settings.countFiles(file_count)}`}
          </small>
        </>
      )}
      describeTotal={({ conversations }) =>
        t.settings.countConversations(conversations)
      }
      describeRemoval={(items, usage) =>
        t.settings.confirm.conversations(
          items?.length ?? usage.conversations,
          items?.reduce((sum, { file_count }) => sum + file_count, 0) ??
            usage.files,
        )
      }
      empty={t.sidebar.empty}
    />
  );
}

function FilesTab() {
  const t = useTexts();
  const formatDate = useDateFormat();
  const [viewed, setViewed] = useState<StoredFile | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  async function download({ id, name }: StoredFile) {
    setFailed(null);
    try {
      await downloadFile(id, name);
    } catch {
      setFailed(name);
    }
  }

  return (
    <>
      {failed && (
        <p className="settings-error" role="alert">
          {t.files.downloadFailed(failed)}
        </p>
      )}
      <ManagedList
        pageSize={FILES_PAGE}
        load={listFiles}
        remove={(items) => deleteFiles(items?.map(({ id }) => id) ?? null)}
        nameOf={({ name }) => name}
        renderItem={(file) => (
          <>
            <button
              type="button"
              title={file.name}
              onClick={() => setViewed(file)}
            >
              {file.name}
            </button>
            <small>
              {t.files.size(file.size)} · {formatDate(file.created_at)} ·{" "}
              <Link to={`/c/${file.conversation_id}`}>
                {file.conversation_title}
              </Link>
            </small>
          </>
        )}
        renderActions={(file) => (
          <button
            type="button"
            className="icon-button"
            aria-label={t.files.download(file.name)}
            title={t.files.download(file.name)}
            onClick={() => void download(file)}
          >
            <Download size={16} />
          </button>
        )}
        describeTotal={({ files, files_size }) =>
          `${t.settings.countFiles(files)}, ${t.files.size(files_size)}`
        }
        describeRemoval={(items, usage) =>
          t.settings.confirm.files(items?.length ?? usage.files)
        }
        empty={t.settings.noFiles}
      />
      {viewed && (
        <FileViewer
          id={viewed.id}
          name={viewed.name}
          onClose={() => setViewed(null)}
        />
      )}
    </>
  );
}

function useDateFormat(): (date: string) => string {
  const format = new Intl.DateTimeFormat(useLanguage(), {
    dateStyle: "medium",
  });
  return (date) => format.format(new Date(date));
}
